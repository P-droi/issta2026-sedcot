#include<stdio.h>
#include<math.h>
int main(void){

	int X,i,j,k,a=0;

	scanf("%d",&X);

		for(j=(int)sqrt(X);j>0;j--)
			for(k=2;(pow(j,k)<=X)&&(k<=9);k++)
				if(pow(j,k)<=X&&pow(j,k)>a)
					a=pow(j,k);

	printf("%d\n",a);

	return 0;
}