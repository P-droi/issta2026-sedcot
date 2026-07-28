#include <stdio.h>
#include <stdlib.h>
int main(void){
    
    int n,m;
    scanf("%d%d",&n,&m);
    
    int a[99],b[99],c[99],d[99];
    for(int i=0;i<n;i++){
        scanf("%d%d",&a[i],&b[i]);
    }
    for(int j=0;j<m;j++){
        scanf("%d%d",&c[j],&d[j]);
    }
    
    for(int k=0;k<n;k++){
        int min=0;
        for(int l=0;l<m;l++){
            if(abs(c[l]-a[k])+abs(d[l]-b[k])<abs(c[min]-a[k])+abs(d[min]-b[k])){
                min=l;
            }
        }
        printf("%d\n",min+1);
    }
}